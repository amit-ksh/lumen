import Markdown from "react-markdown";
import type { Outputs } from "../lib/api/client.ts";

type Note =
  Outputs["incident_notes_api_v1_incidents__incident_id__notes_get"]["items"][number];

export function NoteContent({
  body,
  body_format,
  headingLevel = 3,
}: Pick<Note, "body" | "body_format"> & { headingLevel?: 3 | 4 }) {
  if (body_format === "plain_text") return <p className="note-body">{body}</p>;
  const heading = headingLevel === 3 ? "h3" : "h4";
  return (
    <div className="formatted-note">
      <Markdown
        skipHtml
        allowedElements={[
          "p",
          "em",
          "strong",
          "ul",
          "ol",
          "li",
          "blockquote",
          "pre",
          "code",
          "h1",
          "h2",
          "h3",
          "h4",
          "h5",
          "h6",
          "br",
          "hr",
        ]}
        unwrapDisallowed
        urlTransform={() => ""}
        components={{
          h1: heading,
          h2: heading,
          h3: heading,
          h4: heading,
          h5: heading,
          h6: heading,
        }}
      >
        {body}
      </Markdown>
    </div>
  );
}
