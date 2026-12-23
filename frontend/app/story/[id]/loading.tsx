import { Page } from "@/components/page";
import { LoadingLabel } from "@/components/skeleton";

export default function Loading() {
  return (
    <Page>
      <LoadingLabel>Loading the story…</LoadingLabel>
      <div aria-hidden className="mt-16">
        <div className="skeleton h-3 w-32" />
        <div className="skeleton mt-5 h-10 w-full" />
        <div className="skeleton mt-3 h-10 w-3/4" />
        <div className="skeleton mt-7 h-4 w-full" />
        <div className="skeleton mt-2 h-4 w-full" />
        <div className="skeleton mt-2 h-4 w-1/2" />
        <div className="skeleton mt-8 h-11 w-44 rounded-full" />
      </div>
    </Page>
  );
}
