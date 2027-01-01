/*
 * SPDX-FileCopyrightText: 2022 CERN.
 * SPDX-License-Identifier: MIT
 */

import { clearTimelineInterval } from "../../timelineParent/state/actions";
import { payloadSerializer } from "../../api/serializers";

export const updateComment = ({
  content,
  format,
  files,
  parentRequestEventId,
  requestEventData,
  successEvent,
  loadingEvent,
}) => {
  return async (dispatch, _, config) => {
    dispatch(clearTimelineInterval());
    const commentsApi = config.requestEventsApi(requestEventData.links);

    const payload = payloadSerializer(content, format, files);

    dispatch({
      type: loadingEvent,
      payload: {
        parentRequestEventId,
      },
    });

    const response = await commentsApi.updateComment(payload);

    dispatch({
      type: successEvent,
      payload: {
        updatedComment: response.data,
        parentRequestEventId,
      },
    });

    return response.data;
  };
};

export const deleteComment = ({
  parentRequestEventId,
  requestEventData,
  loadingEvent,
  successEvent,
}) => {
  return async (dispatch, _, config) => {
    dispatch(clearTimelineInterval());
    const commentsApi = config.requestEventsApi(requestEventData.links);

    dispatch({
      type: loadingEvent,
      payload: {
        parentRequestEventId,
      },
    });

    const response = await commentsApi.deleteComment();

    dispatch({
      type: successEvent,
      payload: {
        deletedCommentId: requestEventData.id,
        updatedComment: {
          id: requestEventData.id,
          type: "L",
          // DELETE returns 204. Use the response time until the next timeline fetch.
          updated: new Date(response.headers?.date || Date.now()).toISOString(),
          payload: {
            content: "comment was deleted",
            format: "html",
            event: "comment_deleted",
          },
        },
        parentRequestEventId,
      },
    });

    return response.data;
  };
};
