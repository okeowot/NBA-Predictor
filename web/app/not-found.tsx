import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <h1 className="text-2xl font-bold tracking-tight">Page not found</h1>
      <p className="mt-2 text-muted">That game or day isn&apos;t here. It may not have been published yet.</p>
      <Link prefetch={false} href="/" className="mt-6 inline-block rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-accent-fg hover:opacity-90">
        Back to today
      </Link>
    </div>
  );
}
