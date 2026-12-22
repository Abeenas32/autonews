import Link from "next/link";

import { Notice } from "@/components/notice";
import { Page } from "@/components/page";

export default function NotFound() {
  return (
    <Page>
      <Notice title="This page doesn’t exist">
        <p>The story or category may have been removed.</p>
        <Link href="/" className="button">
          See all stories
        </Link>
      </Notice>
    </Page>
  );
}
