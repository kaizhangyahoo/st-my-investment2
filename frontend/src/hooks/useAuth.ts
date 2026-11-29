import { create } from 'zustand';
import { UserProfile } from '../types';
import { authApi, AuthProviders } from '../services/api';

export interface AuthResult {
  success: boolean;
  error?: string;
}

interface AuthState {
  user: UserProfile | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  authEnabled: boolean | null;
  providers: Omit<AuthProviders, 'auth_enabled'>;
  login: (email: string, password: string) => Promise<AuthResult>;
  signup: (email: string, password: string) => Promise<AuthResult>;
  loginWithToken: (token: string) => Promise<boolean>;
  logout: () => void;
  checkAuth: () => Promise<void>;
}

function formatAuthError(err: any): string {
  const raw = String(err?.response?.data?.detail || err?.message || 'Authentication failed');
  if (raw.includes('EMAIL_NOT_FOUND')) return 'No account found with this email. Try signing up instead.';
  if (raw.includes('INVALID_PASSWORD') || raw.includes('INVALID_LOGIN_CREDENTIALS')) {
    return 'Incorrect email or password. Please try again.';
  }
  if (raw.includes('EMAIL_EXISTS')) return 'An account with this email already exists. Try signing in.';
  if (raw.includes('WEAK_PASSWORD')) return 'Password is too weak. Use at least 6 characters.';
  return raw;
}

export const useAuth = create<AuthState>((set) => {
  const submitCredentials = async (
    mode: 'login' | 'signup',
    email: string,
    password: string,
  ): Promise<AuthResult> => {
    try {
      set({ isLoading: true });
      const res = mode === 'login' ? await authApi.login(email, password) : await authApi.signup(email, password);
      if (res.access_token) {
        localStorage.setItem('access_token', res.access_token);
        set({
          token: res.access_token,
          user: {
            email: res.email || email,
            name: res.display_name || email.split('@')[0],
            provider: 'email',
            user_id: res.user_id,
          },
          isAuthenticated: true,
          isLoading: false,
        });
        return { success: true };
      }
      set({ isLoading: false });
      return { success: false, error: res.error_message || 'Authentication failed' };
    } catch (err) {
      set({ isLoading: false });
      return { success: false, error: formatAuthError(err) };
    }
  };

  return {
    user: null,
    token: localStorage.getItem('access_token'),
    isAuthenticated: Boolean(localStorage.getItem('access_token')),
    isLoading: false,
    authEnabled: null,
    providers: { google: false, github: false, facebook: false },

    login: (email, password) => submitCredentials('login', email, password),
    signup: (email, password) => submitCredentials('signup', email, password),

    loginWithToken: async (token: string) => {
      try {
        set({ isLoading: true });
        localStorage.setItem('access_token', token);
        const user = await authApi.getMe();
        set({ token, user, isAuthenticated: true, isLoading: false });
        return true;
      } catch {
        localStorage.removeItem('access_token');
        set({ token: null, user: null, isAuthenticated: false, isLoading: false });
        return false;
      }
    },

    logout: () => {
      localStorage.removeItem('access_token');
      set({ user: null, token: null, isAuthenticated: false });
    },

    checkAuth: async () => {
      try {
        const cfg = await authApi.getProviders();
        const providers = { google: cfg.google, github: cfg.github, facebook: cfg.facebook };
        if (!cfg.auth_enabled) {
          set({
            authEnabled: false,
            providers,
            isAuthenticated: true,
            user: { email: 'dev@local.host', name: 'Local Dev User', provider: 'local', user_id: 'default' },
          });
          return;
        }
        set({ authEnabled: true, providers });
      } catch {
        set({ authEnabled: true });
      }

      const token = localStorage.getItem('access_token');
      if (!token) {
        set({ isAuthenticated: false, user: null });
        return;
      }
      try {
        const user = await authApi.getMe();
        set({ user, token, isAuthenticated: true });
      } catch {
        localStorage.removeItem('access_token');
        set({ token: null, user: null, isAuthenticated: false });
      }
    },
  };
});
