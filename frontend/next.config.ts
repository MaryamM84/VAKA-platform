import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  devIndicators: { position: "bottom-right" },
  redirects() {
    return [
      { source: "/signup", destination: "/register", permanent: false },
      ...["%20", "%C2%A0"].map((space) => ({
        source: `/profile/skills${space}`,
        destination: "/profile/skills",
        permanent: false,
      })),
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
      },
    },
  },
};

export default nextConfig;
