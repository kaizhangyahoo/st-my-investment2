import React, { useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';

export const OAuthCallback: React.FC = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { loginWithToken } = useAuth();

  useEffect(() => {
    const token = searchParams.get('token');
    const error = searchParams.get('error');

    if (error || !token) {
      navigate(`/login?error=${encodeURIComponent(error || 'missing_token')}`, { replace: true });
      return;
    }

    loginWithToken(token).then((ok) => {
      if (ok) {
        navigate('/', { replace: true });
      } else {
        navigate('/login?error=session_verification_failed', { replace: true });
      }
    });
  }, [searchParams, loginWithToken, navigate]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#16213e] text-white text-sm">
      Completing sign-in...
    </div>
  );
};
