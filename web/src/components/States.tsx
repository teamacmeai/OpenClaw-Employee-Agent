export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="state-box" role="status" aria-live="polite">
      <p>{label}</p>
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="state-box">
      <h3>{title}</h3>
      <p>{description}</p>
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="state-box error-banner" role="alert">
      <p>{message}</p>
    </div>
  );
}
