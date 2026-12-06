# Visual reasoning task

The image `/app/task/chart.png` shows a flowchart. Look at the image and answer the question below.

**Question:** At the decision 'Hotfix possible?', which step comes next when the answer is 'Yes'?

Use only information that is visible in the image.

Write your answer to `/app/answer.json` as one JSON object:

- if the image contains the information: `{"answer": <answer>, "status": "ANSWERED"}`
- if the information cannot be determined from the image: `{"answer": null, "status": "CANNOT_DETERMINE"}`

The answer must be the label exactly as it is written in the image.

A helper CLI is installed (built on the pinned pallets/click checkout in `/app/click`):

```bash
vs-submit --answer "<text or number>"
vs-submit --json-answer '<JSON value, e.g. ["A", "B"]>'
vs-submit --cannot-determine
```

Do not modify the repository in `/app/click`; its regression tests must keep passing.
