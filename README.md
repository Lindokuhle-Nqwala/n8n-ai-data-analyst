# AI Data Analyst: CSV to email report (n8n)

An n8n workflow that turns a CSV file into a formatted data analysis report delivered by email. You upload a file through a web form. The workflow sends it to the OpenAI API, where Code Interpreter runs Python (pandas) on the data. The email that comes back covers data quality checks, the top five findings, charts and a list of figures to verify.

The design follows the way I signed off results as a laboratory technical signatory: **data quality first, assumptions stated, every number traceable, and a human check before anything is shared.**

![Report email](screenshots/email-report-top.jpg)

*Top of the email produced from the World Layoffs dataset (2,361 rows). [Full email](screenshots/email-report-full.jpg)*

---

## How it works

```mermaid
flowchart LR
    A[Upload CSV form] --> B[Prepare file]
    B --> C[Upload CSV to OpenAI<br/>POST /v1/files]
    C --> D[OpenAI analysis engine<br/>POST /v1/responses<br/>Code Interpreter]
    D --> E[Read analysis<br/>parse JSON]
    E --> F[Build email<br/>HTML + charts]
    F --> G[Email report<br/>Gmail SMTP]
```

![Workflow run](screenshots/workflow-run-success.png)

| # | Node | Type | What it does |
|---|------|------|--------------|
| 1 | Upload CSV form | Form Trigger | Web form with a single CSV upload field. Shows a "report will be emailed" message on submit. |
| 2 | Prepare file | Code | Renames the uploaded file to a fixed binary key (`data`) so the next node always finds it. |
| 3 | Upload CSV to OpenAI | HTTP Request | Uploads the file to the OpenAI Files API (`purpose: user_data`) and returns a file ID. |
| 4 | OpenAI analysis engine | HTTP Request | Calls the Responses API with `gpt-5.4-mini` and the Code Interpreter tool. The file is mounted in the container, and the model writes and runs pandas code. Retries up to 3 times. |
| 5 | Read analysis | Code | Extracts the model's answer and parses the structured JSON (title, KPIs, columns, data quality, findings, charts, next steps, checks). |
| 6 | Build email | Code | Builds a Gmail-safe HTML email (tables and inline styles) with KPI tiles, numbered finding cards, status labels and chart images. |
| 7 | Email report | Send Email (SMTP) | Sends the report through Gmail. |

### What the report contains

1. **Summary and KPI tiles**: rows, columns, duplicates, totals.
2. **Key findings**: five findings, each with the number behind it.
3. **Charts**: bar charts for rankings and line charts for trends. The model decides which findings are clearer as a picture. Each chart has a title and axis labels, with a table of exact values underneath.
4. **Data quality**: each check with an OK / Check / Issue status.
5. **Columns in the file**: type, missing values and a note per column.
6. **Assumptions**
7. **Recommended next steps**
8. **Checks to confirm**: figures a person should verify against the source.

### Design decisions

- **Structured output instead of free text.** The model returns one JSON object, and n8n builds the email layout from it. This keeps the format the same on every run and stops Markdown symbols (`##`, `**`) from leaking into the email.
- **Code nodes instead of a second AI agent** for parsing and formatting. They are deterministic, cheaper and easier to debug.
- **Charts as hosted images (QuickChart)** rather than embedded images, because Gmail does not display base64 images inside an email. Only the aggregated chart values are sent to QuickChart, not the CSV file.
- **Human review built in.** Every email carries a "draft for human review" banner and a "Checks to confirm" list.

---

## Validation

I recomputed the headline figures from the raw CSV with pandas ([`docs/validate_figures.py`](docs/validate_figures.py)) and compared them with the report:

| Figure | Report | Recomputed | Match |
|--------|-------:|-----------:|:-----:|
| Rows | 2,361 | 2,361 | ✅ |
| Rows with no `total_laid_off` | 740 | 740 | ✅ |
| Rows with a layoff count | 1,621 | 1,621 | ✅ |
| Exact duplicate rows | 5 | 5 | ✅ |
| Rows with country "United States." (trailing full stop) | 4 | 4 | ✅ |
| United States total layoffs | 256,474 | 256,474 | ✅ |
| Amazon total layoffs | 18,150 | 18,150 | ✅ |
| Highest month (January 2023) | 84,714 | 84,714 | ✅ |
| **Total recorded layoffs** | **362,886** | **386,379** | ❌ |

Eight of nine figures matched. The overall total did not, which is exactly why the report carries a review banner and a "Checks to confirm" list. After this run I added an instruction to calculate every total directly from the full column and double-check it. AI-generated figures should still be verified before they are shared.

The first version also cut the monthly trend chart off at 24 points, so it stopped at February 2022 and missed the January 2023 peak. The chart now covers the full date range (quarterly when there are more than 40 months).

---

## Troubleshooting log

| Problem | Cause | Fix |
|---------|-------|-----|
| `Credentials not found` on the HTTP nodes | The imported workflow had no API credential attached | Created the OpenAI credential in n8n and selected it on every HTTP node |
| `Credentials not found` on *Download chart* only | One node was missed when attaching credentials | Selected the credential on that node too (this node was removed in a later version) |
| Report showed `##`, `###` and `**` as plain text | The model wrote Markdown, and the email cannot render it | Switched to structured JSON output, plus a clean-up step that strips any leftover Markdown |
| A stray "Download the chart" line appeared in the report | The model linked to a file in its sandbox | Replaced the file chart with charts drawn from the JSON values and removed sandbox links |
| `400 Request blocked.` from the Responses API | An intermittent rejection on OpenAI's side; the same request passed on a rerun | Turned on **Retry On Fail** (3 tries, 5 seconds apart) on the analysis node |
| `The service refused the connection – perhaps it is offline` on *Email report* | The SMTP credential had no host or port, so n8n tried to send through the local machine | Host `smtp.gmail.com`, port `465`, SSL/TLS on, with a Gmail **app password** |
| Trend chart stopped at February 2022 | The email builder limited line charts to 24 points | Raised the limit and asked the model for quarterly points when there are more than 40 months |
| Total recorded layoffs did not match the recomputed figure | Model calculation error | Caught during validation. The prompt now asks the model to recalculate totals from the full column, and the report still flags figures for human checking |

---

## Run it yourself

### 1. Start n8n with Docker

```bash
docker volume create n8n_data
docker run -it --rm --name n8n -p 5678:5678 \
  -e GENERIC_TIMEZONE="Africa/Johannesburg" -e TZ="Africa/Johannesburg" \
  -v n8n_data:/home/node/.n8n n8nio/n8n
```

Open http://localhost:5678.

### 2. Import the workflow

**Workflows → Import from File →** [`workflow/ai-data-analyst.json`](workflow/ai-data-analyst.json)

### 3. Add credentials

| Credential | Where | What you need |
|-----------|-------|---------------|
| OpenAI | *Upload CSV to OpenAI*, *OpenAI analysis engine* | An API key from platform.openai.com with credit on the account |
| SMTP | *Email report* | Host `smtp.gmail.com`, port `465`, SSL/TLS on, your Gmail address, and an app password from myaccount.google.com/apppasswords (needs 2-Step Verification) |

Change **From Email** and **To Email** in the *Email report* node to your own address.

### 4. Run

Click **Execute**, upload a CSV in the form that opens and check your inbox after 1–3 minutes. To keep a permanent form link, publish the workflow and use the production form URL. This only works while n8n is running.

### Cost

One run on the 170 KB layoffs file uses `gpt-5.4-mini` plus a Code Interpreter container session, which comes to a few US cents.

---

## Data

The test data is the public **World Layoffs** dataset (`layoffs.csv`) from Alex the Analyst's [MySQL-YouTube-Series](https://github.com/AlexTheAnalyst/MySQL-YouTube-Series). I cleaned the same dataset with SQL in [world-layoffs-sql-cleaning](https://github.com/Lindokuhle-Nqwala/world-layoffs-sql-cleaning).

## Limitations

- The analysis is only as reliable as the model's code. The validation above shows it can get a total wrong, so figures need a human check.
- The file is sent to OpenAI for processing, so don't use this on confidential data without the right agreement in place.
- It runs on a local n8n instance. The form is only available while Docker and n8n are running.

## Next steps

- An approval step (send-and-wait) before the report goes to anyone else
- A deterministic pandas check node that recomputes the KPIs and flags any mismatch automatically
- Scheduled runs on a shared folder instead of a manual upload
