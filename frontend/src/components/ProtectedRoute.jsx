import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";

export default function ProtectedRoute({ children }) {
  const location = useLocation();
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="h-screen flex items-center justify-center text-slate-400">
        Loading ChatFlow...
      </div>
    );
  }

  if (!user) return <Navigate to="/login" state={{from:location.pathname}} replace />;
  return children;
}
