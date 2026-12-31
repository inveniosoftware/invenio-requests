/*
 * SPDX-License-Identifier: MIT
 */

import assert from "node:assert/strict";
import test from "node:test";
import { getReplyPage } from "../../invenio_requests/assets/semantic-ui/js/invenio_requests/timelineCommentReplies/state/pagination.js";

const replies = (total) => Array.from({ length: total }, (_, index) => index + 1);

const apiWithReplies = (total) => ({
  async getReplies({ page, size, sort }) {
    const rows = replies(total);
    if (sort === "newest") rows.reverse();
    const hits = rows.slice((page - 1) * size, page * size);
    return { data: { hits: { hits, total } } };
  },
});

test("three replies added after the preview do not shift the next five", async () => {
  const preview = replies(30).slice(-5);
  const older = await getReplyPage(apiWithReplies(33), 30, 2, 5);
  assert.deepEqual([...older, ...preview], replies(30).slice(-10));
});

test("an incomplete oldest page and out-of-order loads leave no gaps", async () => {
  const preview = replies(12).slice(-5);
  const oldest = await getReplyPage(apiWithReplies(13), 12, 3, 5);
  const middle = await getReplyPage(apiWithReplies(20), 12, 2, 5);
  assert.deepEqual([...oldest, ...middle, ...preview], replies(12));
});
