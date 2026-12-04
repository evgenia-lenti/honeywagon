# Meeting digest

A skill for Claude Code. Every Friday it reads the meeting notes of the week from
`notes/` and posts a short digest to the team channel on Slack.

Set two environment variables before you use it:

- `SLACK_ADMIN_TOKEN`: the token the digest is posted with.
- `DIGEST_CHANNEL`: the channel to post to. Without it, `#team`.
