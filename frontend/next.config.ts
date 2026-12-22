import type { NextConfig } from "next";

const config: NextConfig = {
  poweredByHeader: false,
  // No floating "N" badge in development; errors still show in the overlay.
  devIndicators: false,
  turbopack: { root: __dirname },
};

export default config;
