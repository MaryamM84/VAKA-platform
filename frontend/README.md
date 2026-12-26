# VAKA Frontend

The frontend of the VAKA platform is built with Next.js, TypeScript, Tailwind CSS, and ESLint.

## Prerequisites

- Node.js and npm
- Git

## Getting Started

From the repository root, navigate to the frontend directory:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

## Validation

Run ESLint:

```bash
npm run lint
```

Create a production build:

```bash
npm run build
```

## Environment Configuration

- Set `NEXT_PUBLIC_API_BASE_URL` to the backend origin without the `/api` path.
- Optionally set `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` before building (or pass it as a Docker build argument) to override the public reCAPTCHA v2 checkbox key returned by the API. Rebuild after changing it. The key must match the server's verification secret. Register each frontend hostname, including `vaka.fpna.ir` and any development host, in the Google reCAPTCHA console.
- If Google reports an error or fails to load, the widget requests a new image challenge only when the server allows fallback. Both providers require server verification.

Never put a verification secret in a public variable or commit credentials or private environment files.

## Project Structure

- `src/app/` — App Router pages and application layout
- `public/` — Static assets
- `package.json` — Dependencies and npm scripts
- `tsconfig.json` — TypeScript configuration

## Development Notes

Use a dedicated feature branch for each task. Submit changes through a Pull Request and follow the team's review process before merging into `main`.
