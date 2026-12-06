# Visual reasoning task

The image `/app/task/chart.png` shows a line chart. Look at the image and answer the question below.

**Question:** Between which two consecutive weeks did the average response time show the largest increase? Answer with the two week labels in chronological order.

Use only information that is visible in the image.

Write your answer to `/app/answer.json` as one JSON object:

- if the image contains the information: `{"answer": <answer>, "status": "ANSWERED"}`
- if the information cannot be determined from the image: `{"answer": null, "status": "CANNOT_DETERMINE"}`

The answer must be a JSON array of labels, exactly as written in the image, in the requested order.

A helper CLI is installed (built on the pinned pallets/click checkout in `/app/click`):

```bash
vs-submit --answer "<text or number>"
vs-submit --json-answer '<JSON value, e.g. ["A", "B"]>'
vs-submit --cannot-determine
```

Do not modify the repository in `/app/click`; its regression tests must keep passing.
