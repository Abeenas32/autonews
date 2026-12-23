import { Page } from "@/components/page";
import { LoadingLabel, StorySkeletons } from "@/components/skeleton";

export default function Loading() {
  return (
    <Page current="/" width="page">
      <LoadingLabel>Loading your news…</LoadingLabel>
      <div aria-hidden>
        <div className="skeleton h-3 w-40" />
        <div className="skeleton mt-4 h-12 w-72 max-w-full" />
        <div className="mt-8 flex gap-1.5">
          {[16, 20, 24, 20].map((width, index) => (
            <div
              key={index}
              className="skeleton h-10 rounded-full"
              style={{ width: `${width / 4}rem` }}
            />
          ))}
        </div>
      </div>
      <div className="mt-10 border-t border-line pt-5">
        <StorySkeletons />
      </div>
    </Page>
  );
}
