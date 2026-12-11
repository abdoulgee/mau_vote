// Student-facing pages use the dark version of the design (see globals.css).
export default function StudentLayout({ children }: { children: React.ReactNode }) {
  return <div className="theme-dark min-h-screen">{children}</div>;
}
