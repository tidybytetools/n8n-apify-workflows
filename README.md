# n8n + Apify workflow templates by Tidy Byte Tools

Five ready-to-import [n8n](https://n8n.io) workflow templates that call live, public [Tidy Byte Tools Apify Actors](https://apify.com/tidybytetools) through the Apify API. Each template is a complete automation: a trigger, the Apify call, and clean-up steps that leave you with rows, chunks or a report you can send to Google Sheets, a CRM, Slack, email or a vector store.

No API token is stored in any file. Each workflow uses n8n's standard **Header Auth** credential, so your Apify token stays in your own n8n credentials.

## The workflows

| # | Workflow | What it does | Apify Actor | Free browser tool |
|---|----------|--------------|-------------|-------------------|
| 01 | [PDF invoice table extractor](workflows/01-pdf-invoice-table-extractor.json) | Pulls tables out of invoice, statement or report PDFs and outputs one item per table row, as JSON and as a CSV file. | [pdf-table-pull](https://apify.com/tidybytetools/pdf-table-pull) | [PDF Table Pull](https://tidybytetools.com/tools/pdf-table-pull/) |
| 02 | [URL and doc to RAG Markdown](workflows/02-url-and-doc-to-rag-markdown.json) | Turns web pages, PDFs and Word files into clean Markdown chunks with heading paths and page numbers, shaped for Pinecone, Qdrant, Supabase or PGVector. Also outputs the full Markdown of each file. | [doc-to-markdown](https://apify.com/tidybytetools/doc-to-markdown) | [Doc2MD](https://tidybytetools.com/tools/doc2md/) |
| 03 | [B2B lead contact enrichment](workflows/03-b2b-lead-contact-enrichment.json) | Visits a list of company domains and returns one CRM-ready row per company with public emails, phones and social profiles, plus a branch with only the companies where an email was found. | [website-contact-finder](https://apify.com/tidybytetools/website-contact-finder) | [Website Contact Finder](https://tidybytetools.com/tools/website-contact-finder/) |
| 04 | [Automated SEO and JSON-LD site audit](workflows/04-automated-seo-jsonld-site-audit.json) | Audits pages weekly (or on demand) for title, meta description, canonical, H1, Open Graph, Twitter card and JSON-LD problems, and builds a summary alert plus one row per issue. | [seo-meta-jsonld-audit](https://apify.com/tidybytetools/seo-meta-jsonld-audit) | [All free tools](https://tidybytetools.com/tools/) |
| 05 | [Scheduled broken link monitor](workflows/05-scheduled-broken-link-monitor.json) | Scans the links on your pages every day (or on demand), keeps links with status 400 or higher and links that failed to load, and builds a broken-link report. | [broken-link-checker](https://apify.com/tidybytetools/broken-link-checker) | [Link Check](https://tidybytetools.com/tools/link-check/) |

## Import a workflow into n8n

1. Open the workflow file above and click **Raw**, then save or copy the JSON. You can also download the raw file directly, for example:
   `https://raw.githubusercontent.com/tidybytetools/n8n-apify-workflows/main/workflows/01-pdf-invoice-table-extractor.json`
2. In n8n, create a new workflow. Open the menu (three dots) and choose **Import from File**, or simply paste the copied JSON onto the canvas.
3. Set up the Apify credential as described below.
4. Click **Execute workflow**.

Every workflow starts with a working sample input, so you can run it right after adding the credential.

## Apify credential (one minute)

1. Sign in to [Apify](https://console.apify.com) and copy your Personal API token from **Settings**, then **API & Integrations**. A free Apify account is enough to start.
2. In n8n, create a new credential of type **Header Auth**.
3. Set **Name** to `Authorization` and **Value** to `Bearer` followed by a space and your token.
4. Open the HTTP Request node whose name starts with **Run ... on Apify** and select that credential.

The HTTP Request node calls the synchronous Apify endpoint:

```
POST https://api.apify.com/v2/acts/tidybytetools~<actor>/run-sync-get-dataset-items
```

It waits for the Actor run to finish (up to 300 seconds) and returns the dataset items directly, so no polling is needed.

## Triggers and inputs

- **01, 02 and 03** start from a manual trigger or a POST webhook. Send JSON to the webhook to use your own input:
  - 01: `{"pdfUrl": "https://example.com/invoice.pdf"}` or `{"pdfUrls": ["https://..."], "pages": "1-2"}`
  - 02: `{"url": "https://example.com/docs"}` or `{"urls": ["https://...pdf", "https://...docx"]}`
  - 03: `{"domains": ["example.com", "another.com"]}`
  - The webhook replies with the workflow result when the last node finishes.
- **04 and 05** start from a manual trigger or a schedule (04: Mondays at 08:00, 05: daily at 07:00). Edit the page list in the **Set inputs** node. 05 can also check a sitemap by sending `sitemapUrls` instead of `pagesToScan`.

To deliver results, connect your own Google Sheets, Airtable, HubSpot, Slack, Gmail, Telegram or vector store node after the output nodes.

## Costs

The Actors use Apify pay-per-event pricing, charged to your own Apify account. Small runs like the built-in samples cost a fraction of a cent. Check each Actor page for current prices.

## Validation

```bash
python3 tests/validate_workflows.py
```

The test suite checks that every workflow parses, has unique node ids and names and valid positions, has no dangling connections, calls a live public Tidy Byte Tools Actor (HTTP 200), sends only input keys that exist in that Actor's live input schema, and that no tokens or secrets are present. It runs on every push in GitHub Actions. Use `--offline` to skip the network checks.

All five workflows were also imported into n8n 2.50 and executed end to end against the live Actors.

## License

[MIT](LICENSE)
