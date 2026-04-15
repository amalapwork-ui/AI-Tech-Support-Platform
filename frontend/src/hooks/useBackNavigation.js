import { useNavigate } from "react-router-dom";

/**
 * Returns a goBack() function that navigates to the previous history entry.
 *
 * Security guarantees:
 *  - Uses React Router's navigate(-1) — pure client-side, no URL params, no token exposure.
 *  - Does NOT modify localStorage, sessionStorage, or any auth state.
 *  - PrivateRoute re-runs on every navigation, so role-based guards are always enforced.
 *
 * Edge cases:
 *  - Direct page load (window.history.length === 1): navigate(-1) is a no-op in browsers,
 *    so we redirect to `fallback` instead.
 *  - After logout: user presses back → PrivateRoute sees user===null → redirects to /login.
 *    This is handled by the PrivateRoute guard, not here.
 *
 * @param {string} fallback  Route to navigate to when there is no history. Default: "/dashboard"
 */
export function useBackNavigation(fallback = "/dashboard") {
  const navigate = useNavigate();

  return function goBack() {
    if (window.history.length > 1) {
      navigate(-1);
    } else {
      navigate(fallback, { replace: true });
    }
  };
}
