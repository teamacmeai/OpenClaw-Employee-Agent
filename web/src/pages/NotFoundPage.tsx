import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className="state-box">
      <h2>Page not found</h2>
      <p>The page you requested does not exist or you do not have access.</p>
      <Link to="/">Back to My Reports</Link>
    </div>
  );
}
