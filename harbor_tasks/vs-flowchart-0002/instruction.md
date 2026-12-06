# Visual reasoning task

The image `/app/task/chart.png` shows a flowchart. Look at the image and answer the question below.

**Question:** Following the arrows, is it possible to reach 'Deploy Canary' starting from 'Full Rollout'? Answer yes or no.

Use only information that is visible in the image.

Write your answer to `/app/answer.json` as one JSON object:

- if the image contains the information: `{"answer": <answer>, "status": "ANSWERED"}`
- if the information cannot be determined from the image: `{"answer": null, "status": "CANNOT_DETERMINE"}`

The answer must be "yes" or "no".

A helper CLI is installed (built on the pinned pallets/click checkout in `/app/click`):

```bash
vs-submit --answer "<text or number>"
vs-submit --json-answer '<JSON value, e.g. ["A", "B"]>'
vs-submit --cannot-determine
```

Do not modify the repository in `/app/click`; its regression tests must keep passing.
