// Matches Python's f"${value:,.2f}" formatting used by the reports, so a
// figure reads the same on the page and in the PDF.
export function formatMoney(value: number): string {
  return `$${value.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

// Headline money: "$33.6M", "$412K". The exact figure stays one hover or
// one table away; a KPI only needs to be read at a glance.
export function formatMoneyCompact(value: number): string {
  return `$${new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: value >= 1_000_000 ? 2 : 1,
  }).format(value)}`;
}

export function formatInteger(value: number): string {
  return Math.round(value).toLocaleString("en-US");
}

export function pluralize(count: number, one: string, many = `${one}s`): string {
  return `${count.toLocaleString("en-US")} ${count === 1 ? one : many}`;
}
