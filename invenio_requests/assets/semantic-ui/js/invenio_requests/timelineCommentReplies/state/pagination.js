/*
 * SPDX-License-Identifier: MIT
 */

/**
 * Reply pages are numbered from the newest end of the preview. Keep that
 * boundary fixed when new replies arrive by reading offsets from the oldest end.
 * Deleted replies remain in the timeline, so those offsets stay stable.
 */
export const getReplyPage = async (api, total, page, size) => {
  const end = total - (page - 1) * size;
  if (end <= 0) return [];

  const start = Math.max(0, end - size);
  const first = Math.floor(start / size) + 1;
  const last = Math.ceil(end / size);
  // A partial oldest page offsets the UI pages from the API page boundaries.
  const pages = first === last ? [first] : [first, last];
  const responses = await Promise.all(
    pages.map((number) => api.getReplies({ size, page: number, sort: "oldest" }))
  );
  const offset = start % size;
  return responses
    .flatMap((response) => response.data.hits.hits)
    .slice(offset, offset + end - start);
};
