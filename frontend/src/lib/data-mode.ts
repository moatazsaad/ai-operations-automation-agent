// What kind of data this deployment shows. The frontend can't tell which
// database the API reads, so the build says so: NEXT_PUBLIC_DATA_MODE is
// baked into the static export (it is a label, not a secret). Anything other
// than "production" is shown as synthetic demo data, so a build that forgets
// to set it never presents demo figures as real ones.
export type DataMode = "demo" | "production";

export const DATA_MODE: DataMode =
  process.env.NEXT_PUBLIC_DATA_MODE === "production" ? "production" : "demo";

export const DATA_MODE_LABEL: Record<DataMode, { short: string; long: string }> = {
  demo: {
    short: "Synthetic data",
    long: "Synthetic demo dataset - suppliers, items and orders are generated, not a real company's records.",
  },
  production: {
    short: "Live data",
    long: "Production dataset.",
  },
};
