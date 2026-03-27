import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { getCurrentAdmin, loginAdmin, logoutAdmin } from '../services/api';

interface User {
  email: string;
}

interface AuthContextType {
  isAuthenticated: boolean;
  user: User | null;
  token: string | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<boolean>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  // Restore auth from secure HttpOnly cookie session.
  useEffect(() => {
    const restoreSession = async () => {
      try {
        const me = await getCurrentAdmin();
        setIsAuthenticated(true);
        setUser({ email: me.email });
        // Marker token to keep existing guarded code paths functional when session is cookie-based.
        setToken('__cookie__');
      } catch {
        setIsAuthenticated(false);
        setUser(null);
        setToken(null);
      } finally {
        setIsLoading(false);
      }
    };

    void restoreSession();
  }, []);

  const login = async (email: string, password: string): Promise<boolean> => {
    try {
      const response = await loginAdmin(email, password);
      const userData = { email };
      setIsAuthenticated(true);
      setUser(userData);
      setToken(response.access_token);
      return true;
    } catch (error) {
      console.error('Login failed:', error);
      return false;
    }
  };

  const logout = () => {
    void logoutAdmin();
    setIsAuthenticated(false);
    setUser(null);
    setToken(null);
  };

  return (
    <AuthContext.Provider value={{ isAuthenticated, user, token, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
