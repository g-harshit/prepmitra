"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { mockHref, practiceHref } from "@/lib/links";

/*
 * Old addresses had the id in the path: /mocks/<id> and /practice/<id>. The site is
 * now plain files, which cannot have a page for every id, so the id moved into the
 * query string. The host sends the old addresses here (see render.yaml) and this
 * forwards them, so links and bookmarks made before the change still open.
 */
export default function MovedPage() {
  const router = useRouter();

  useEffect(() => {
    const { pathname, search } = window.location;
    const [, section, id] = pathname.split("/");
    const isId = /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(id ?? "");
    if (section === "mocks" && isId) router.replace(mockHref(id));
    else if (section === "practice" && isId) router.replace(practiceHref(id));
    // A real page asked for without its closing slash, such as /mocks/new, also
    // lands here on a file host. Send it to the page itself.
    else if (id && !pathname.endsWith("/")) router.replace(`${pathname}/${search}`);
    else router.replace("/");
  }, [router]);

  return <p className="hint">Opening…</p>;
}
