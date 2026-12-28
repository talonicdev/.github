// Optional parity check for Node 22 with @talonic/mcp 0.1.181 already installed.
// It compares the fictional fixtures and exits nonzero on any unexpected result.
// The installed package version is not checked here.
import { readFile } from "node:fs/promises"
import { compareCsv } from "@talonic/mcp/csv"

const csv = (name) => readFile(new URL(name, import.meta.url))

const review = ({ report, sameBytes }) => {
  if (sameBytes || report.status === "empty") throw Error("Check the two source exports.")
  // Three fixture IDs must all be present, so an empty report cannot pass.
  if (report.evidence.length !== 3) throw Error("Expected evidence for three IDs.")
  return report.evidence.filter((row) => row.state !== "matched")
}

const ledger = await csv("ledger.csv")
const first = await compareCsv(ledger, await csv("payments.csv"), {
  left: { key: "invoice_id", amount: "amount" },
  right: { key: "Reference", amount: "Paid" },
})
const differences = review(first)
if (first.report.status !== 'review' ||
    differences.some(row => row.state !== 'different_amount') ||
    differences.map(row => row.key).sort().join(',') !== 'INV-1,INV-2') throw Error("Expected exactly two differences.")

const corrected = await compareCsv(
  ledger,
  await csv("payments_corrected.csv"),
  first.report.recipe,
)
if (corrected.report.status !== 'matched' || review(corrected).length !== 0) throw Error("Expected no mismatches after correction.")

console.log(
  JSON.stringify({
    fictional: true,
    first: { status: first.report.status, review: differences },
    corrected: {
      status: corrected.report.status,
      changed: corrected.report.changed_since_baseline,
      review: [],
    },
  }),
)
