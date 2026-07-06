import './globals.css';

export const metadata = {
  title: 'PresentAI — Practice. Present. Improve.',
  description:
    'AI-powered presentation evaluator for students. Get instant feedback from HOD, Class Teacher, and Subject Teacher AI personas.',
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
