import { EmptyState } from "../components/States";

export function PlaceholderPage({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <section>
      <h1>{title}</h1>
      <EmptyState title={title} description={description} />
    </section>
  );
}
