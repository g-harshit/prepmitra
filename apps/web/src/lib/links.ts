// Addresses of pages about one item. The id travels in the query string because the
// website is exported as plain files, and a file cannot exist for every id.

export function mockHref(id: string): string {
  return `/mock?id=${id}`;
}

export function practiceHref(id: string): string {
  return `/practice/test?id=${id}`;
}
