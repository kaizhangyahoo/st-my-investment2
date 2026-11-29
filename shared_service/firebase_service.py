"""
Firebase Service Module for Login History Logging

This module handles Firebase Firestore operations for storing user login events.
To use this module, you need:
1. A Firebase project with Firestore enabled
2. A service account key JSON file (download from Firebase Console > Project Settings > Service Accounts)
3. Set the FIREBASE_SERVICE_ACCOUNT_PATH environment variable or place the file as 'firebase-service-account.json'
"""

import os
import uuid
from datetime import datetime, timezone
from typing import Optional
import json
import firebase_admin
from firebase_admin import credentials, firestore
import requests


# Firebase Admin SDK - will be initialized lazily
_firebase_app = None
_firestore_client = None


def _initialize_firebase():
    """Initialize Firebase Admin SDK if not already initialized.

    Loading priority:
      1. Already initialised (module-level cache or a previous firebase_admin.initialize_app call).
      2. FIREBASE_CONFIG or FIREBASE_SERVICE_ACCOUNT env var -- JSON string or path.
      3. Well-known local filenames: firebase_config.json, firebase-service-account.json.
    """
    global _firebase_app, _firestore_client

    if _firebase_app is not None and _firestore_client is not None:
        return True

    def _init_from_dict(cred_info, source):
        global _firebase_app, _firestore_client
        if 'private_key' in cred_info:
            cred_info['private_key'] = cred_info['private_key'].replace('\\n', '\n')
        cred = credentials.Certificate(cred_info)
        _firebase_app = firebase_admin.initialize_app(cred)
        _firestore_client = firestore.client()
        print(f"\u2705 Firebase initialized from {source}.")
        return True

    def _init_from_path(path):
        global _firebase_app, _firestore_client
        try:
            cred = credentials.Certificate(path)
            _firebase_app = firebase_admin.initialize_app(cred)
            _firestore_client = firestore.client()
            print(f"\u2705 Firebase initialized from file: {path}")
            return True
        except Exception:
            with open(path, 'r') as f:
                return _init_from_dict(json.load(f), f"file (PEM-fixed): {path}")

    try:
        # Reuse an already-initialised app (e.g. the Streamlit process).
        _firebase_app = firebase_admin.get_app()
        _firestore_client = firestore.client()
        return True
    except ValueError:
        pass  # No app yet -- fall through to initialise one.

    service_account_data = os.environ.get('FIREBASE_CONFIG') or os.environ.get('FIREBASE_SERVICE_ACCOUNT')
    config_files = ['firebase_config.json', 'firebase-service-account.json']

    try:
        if service_account_data:
            if service_account_data.strip().startswith('{'):
                try:
                    return _init_from_dict(json.loads(service_account_data), "environment variable JSON")
                except Exception as e:
                    print(f"\u26a0\ufe0f Failed to parse Firebase credentials JSON from env var: {e}")
            elif os.path.exists(service_account_data):
                try:
                    return _init_from_path(service_account_data)
                except Exception as e:
                    print(f"\u26a0\ufe0f Failed to initialize Firebase from path '{service_account_data}': {e}")

        for config_file in config_files:
            if os.path.exists(config_file):
                try:
                    return _init_from_path(config_file)
                except Exception as e:
                    print(f"\u26a0\ufe0f Failed to initialize Firebase from local file '{config_file}': {e}")

        print("\u26a0\ufe0f Firebase not configured. Login history will not be recorded.")
        return False

    except ImportError:
        print("\u26a0\ufe0f firebase-admin not installed. Run: pip install firebase-admin")
        return False
    except Exception as e:
        print(f"\u26a0\ufe0f Failed to initialize Firebase: {e}")
        return False
def log_login_event(
    user_email: str,
    user_name: Optional[str] = None,
    provider: str = "unknown",
    user_id: Optional[str] = None,
    additional_info: Optional[dict] = None
) -> bool:
    """
    Log a user login event to Firestore.
    
    Args:
        user_email: The user's email address
        user_name: The user's display name (optional)
        provider: The authentication provider (e.g., 'google', 'github')
        user_id: Unique user identifier from the auth provider (optional)
        additional_info: Any additional metadata to store (optional)
    
    Returns:
        True if successfully logged, False otherwise
    """
    if not _initialize_firebase() or _firestore_client is None:
        return False
    
    try:
        login_record = {
            "email": user_email,
            "name": user_name,
            "provider": provider,
            "user_id": user_id,
            "timestamp": datetime.now(timezone.utc),
            "timestamp_iso": datetime.now(timezone.utc).isoformat(),
        }
        
        if additional_info:
            login_record["metadata"] = additional_info
        
        # Add to 'login_history' collection
        _firestore_client.collection("login_history").add(login_record)
        print(f"✅ Login event logged for {user_email}")
        return True
        
    except Exception as e:
        print(f"⚠️ Failed to log login event: {e}")
        return False


def resolve_or_create_user(
    email: Optional[str] = None,
    name: Optional[str] = None,
    provider: str = "email",
    provider_user_id: Optional[str] = None,
) -> str:
    """Resolve a login to a canonical user ID (`uid`) in the Firestore `users` collection.

    Auto-links logins that share a verified email address across providers (Email, Google,
    GitHub, Facebook), and creates a `users/{uid}` document with default preferences on first
    sign-in. Falls back to email or `{provider}:{id}` when Firestore is not configured.
    """
    normalized_email = email.strip().lower() if email and "@" in email else None
    fallback_uid = normalized_email or f"{provider}:{provider_user_id or 'local'}"

    if not _initialize_firebase() or _firestore_client is None:
        return fallback_uid

    try:
        users_ref = _firestore_client.collection("users")
        matched_doc = None

        if provider_user_id:
            by_provider = list(
                users_ref.where(f"providers.{provider}.id", "==", str(provider_user_id)).limit(1).stream()
            )
            if by_provider:
                matched_doc = by_provider[0]

        if matched_doc is None and normalized_email:
            by_email = list(users_ref.where("email", "==", normalized_email).limit(1).stream())
            if by_email:
                matched_doc = by_email[0]

        now = datetime.now(timezone.utc)
        provider_entry = {"id": str(provider_user_id) if provider_user_id else None, "email": normalized_email}

        if matched_doc is not None:
            uid = matched_doc.id
            data = matched_doc.to_dict() or {}
            updates: dict = {
                "last_login_at": now,
                f"providers.{provider}": provider_entry,
            }
            if normalized_email and not data.get("email"):
                updates["email"] = normalized_email
            if name and not data.get("display_name"):
                updates["display_name"] = name
            users_ref.document(uid).update(updates)
            return uid

        uid = uuid.uuid4().hex
        display_name = name or (normalized_email.split("@")[0] if normalized_email else f"{provider.title()} User")
        users_ref.document(uid).set({
            "uid": uid,
            "email": normalized_email,
            "display_name": display_name,
            "providers": {provider: provider_entry},
            "preferences": {
                "base_currency": "GBP",
                "default_benchmark": "^GSPC",
            },
            "created_at": now,
            "last_login_at": now,
        })
        return uid
    except Exception as e:
        print(f"⚠️ Failed to resolve/create user in Firestore: {e}")
        return fallback_uid


def get_user_login_history(user_email: str, limit: int = 50) -> list:
    """
    Get login history for a specific user.
    
    Args:
        user_email: The user's email address
        limit: Maximum number of records to return
    
    Returns:
        List of login records, ordered by timestamp descending
    """
    if not _initialize_firebase() or _firestore_client is None:
        return []
    
    try:
        docs = (
            _firestore_client
            .collection("login_history")
            .where("email", "==", user_email)
            .order_by("timestamp", direction="DESCENDING")
            .limit(limit)
            .stream()
        )
        
        return [{"id": doc.id, **(doc.to_dict() or {})} for doc in docs]
        
    except Exception as e:
        print(f"⚠️ Failed to get login history: {e}")
        return []


def get_all_login_history(limit: int = 100, sort_by: str = "timestamp", sort_direction: str = "DESCENDING") -> list:
    """
    Get all login history (admin function).
    
    Args:
        limit: Maximum number of records to return
        sort_by: Field to sort by (default 'timestamp')
        sort_direction: 'ASCENDING' or 'DESCENDING' (default 'DESCENDING')
    
    Returns:
        List of all login records, ordered by timestamp descending
    """
    if not _initialize_firebase() or _firestore_client is None:
        return []
    
    try:
        docs = (
            _firestore_client
            .collection("login_history")
            .order_by(sort_by, direction=sort_direction)
            .limit(limit)
            .stream()
        )
        
        return [{"id": doc.id, **(doc.to_dict() or {})} for doc in docs]
        
    except Exception as e:
        print(f"⚠️ Failed to get all login history: {e}")
        return []


# ============================================================================
# Firebase Email/Password Authentication (REST API)
# ============================================================================

def _get_firebase_api_key() -> Optional[str]:
    """Get Firebase Web API Key from environment or config file."""
    # Priority 1: Environment variable FIREBASE_CONFIG or FIREBASE_SERVICE_ACCOUNT (JSON string)
    firebase_config = os.environ.get('FIREBASE_CONFIG') or os.environ.get('FIREBASE_SERVICE_ACCOUNT')
    if firebase_config and firebase_config.strip().startswith('{'):
        try:
            data = json.loads(firebase_config)
            if 'web_api_key' in data:
                return data['web_api_key']
        except Exception:
            pass

    # Priority 2: Direct environment variable
    api_key = os.environ.get('FIREBASE_API_KEY')
    if api_key:
        return api_key
    
    # Priority 3: Unified local config file
    config_files = ['firebase_config.json', 'no_git_push.xml', 'no_git_push.json']
    for config_file in config_files:
        if os.path.exists(config_file):
            try:
                with open(config_file, 'r') as f:
                    content = f.read()
                    
                    # If it's the new unified JSON
                    if config_file.endswith('.json'):
                        try:
                            data = json.loads(content)
                            if 'web_api_key' in data:
                                return data['web_api_key']
                            # Fallback to regex if web_api_key missing but exists in content
                        except Exception:
                            pass
                            
                    # Regex fallback for XML or malformed JSON
                    import re
                    match = re.search(r'apiKey["\s:]+["\']?([A-Za-z0-9_-]+)', content)
                    if not match: # Try web_api_key specifically
                        match = re.search(r'web_api_key["\s:]+["\']?([A-Za-z0-9_-]+)', content)
                        
                    if match:
                        return match.group(1)
            except Exception:
                pass
    
    return None


def sign_in_with_email_password(email: str, password: str) -> dict:
    """
    Sign in a user with email and password using Firebase REST API.
    
    Args:
        email: User's email address
        password: User's password
    
    Returns:
        dict with keys: success, user_id, email, id_token, error_message
    """
    
    api_key = _get_firebase_api_key()
    if not api_key:
        return {"success": False, "error_message": "Firebase API key not configured"}
    
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={api_key}"
    
    payload = {
        "email": email,
        "password": password,
        "returnSecureToken": True
    }
    
    try:
        response = requests.post(url, json=payload)
        data = response.json()
        
        if response.status_code == 200:
            return {
                "success": True,
                "user_id": data.get("localId"),
                "email": data.get("email"),
                "display_name": data.get("displayName"),
                "id_token": data.get("idToken"),
                "error_message": None
            }
        else:
            error_msg = data.get("error", {}).get("message", "Unknown error")
            return {
                "success": False,
                "error_message": error_msg
            }
    except Exception as e:
        return {"success": False, "error_message": str(e)}


def sign_up_with_email_password(email: str, password: str) -> dict:
    """
    Sign up a new user with email and password using Firebase REST API.
    
    Args:
        email: User's email address
        password: User's password (min 6 characters)
    
    Returns:
        dict with keys: success, user_id, email, id_token, error_message
    """
    import requests
    
    api_key = _get_firebase_api_key()
    if not api_key:
        return {"success": False, "error_message": "Firebase API key not configured"}
    
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={api_key}"
    
    payload = {
        "email": email,
        "password": password,
        "returnSecureToken": True
    }
    
    try:
        response = requests.post(url, json=payload)
        data = response.json()
        
        if response.status_code == 200:
            return {
                "success": True,
                "user_id": data.get("localId"),
                "email": data.get("email"),
                "id_token": data.get("idToken"),
                "error_message": None
            }
        else:
            error_msg = data.get("error", {}).get("message", "Unknown error")
            return {
                "success": False,
                "error_message": error_msg
            }
    except Exception as e:
        return {"success": False, "error_message": str(e)}
