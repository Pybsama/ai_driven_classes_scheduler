import Link from "next/link";
import { Logo } from "@/components/Logo";
import { HeroIllustration } from "@/components/HeroIllustration";
import { ChatIcon, GridIcon, ShieldIcon, BoltIcon } from "@/components/icons";

const FEATURES = [
  {
    icon: ChatIcon,
    color: "#e35b3f",
    bg: "#fbe7df",
    title: "Describe changes in plain language",
    text: "Tell the co-pilot a teacher can't teach after 4pm — it proposes a precise constraint that you approve.",
  },
  {
    icon: GridIcon,
    color: "#3a6a85",
    bg: "#e2ecf0",
    title: "A solver that proves it's right",
    text: "Google OR-Tools CP-SAT checks every room, professor, and class for conflicts — no double-bookings, ever.",
  },
  {
    icon: ShieldIcon,
    color: "#52785f",
    bg: "#e4ecdf",
    title: "Your school's data stays yours",
    text: "Every account is scoped to its own school, enforced by the server and by row-level security.",
  },
  {
    icon: BoltIcon,
    color: "#e3a53f",
    bg: "#f7ead2",
    title: "Fast enough to iterate live",
    text: "A 30-class lycée gets a conflict-free timetable in under a minute, and re-solves move as few sessions as possible.",
  },
];

const STEPS = [
  {
    title: "Register your school",
    text: "One sign-up per school. Import your teachers, rooms and classes straight from Excel.",
  },
  {
    title: "Describe your constraints",
    text: "Lab requirements, sports cutoffs, teacher availability — use the rule builder or plain language.",
  },
  {
    title: "Get a provably valid timetable",
    text: "The CP-SAT solver generates a schedule with zero conflicts, or tells you exactly why one isn't possible.",
  },
];

export default function HomePage() {
  return (
    <>
      <header className="navbar">
        <div className="container navbar-inner">
          <Logo />
          <nav className="nav-links">
            <a href="#features">Features</a>
            <a href="#how-it-works">How it works</a>
          </nav>
          <div className="nav-actions">
            <Link href="/login" className="btn btn-ghost">
              Sign in
            </Link>
            <Link href="/login" className="btn btn-primary">
              Get started
            </Link>
          </div>
        </div>
      </header>

      <main>
        <div className="container hero">
          <div>
            <span className="eyebrow">AI assistant + exact solver</span>
            <h1>Timetables that are actually conflict-free.</h1>
            <p className="hero-sub">
              Describe scheduling rules in French, English or Derja. A constraint solver — not a language model —
              guarantees the result never double-books a room, a professor, or a class.
            </p>
            <div className="hero-actions">
              <Link href="/login" className="btn btn-primary">
                Get started free
              </Link>
              <a href="#how-it-works" className="btn btn-secondary">
                See how it works
              </a>
            </div>
          </div>
          <HeroIllustration />
        </div>

        <section id="features" className="container">
          <div className="section-head">
            <h2>Built for the two hard parts of scheduling</h2>
            <p>Understanding what people actually need, and proving the result respects every rule.</p>
          </div>
          <div className="feature-grid">
            {FEATURES.map((f) => {
              const Icon = f.icon;
              return (
                <div className="feature-card" key={f.title}>
                  <div className="feature-icon" style={{ background: f.bg }}>
                    <Icon color={f.color} />
                  </div>
                  <h3>{f.title}</h3>
                  <p>{f.text}</p>
                </div>
              );
            })}
          </div>
        </section>

        <section id="how-it-works" className="container">
          <div className="section-head">
            <h2>From a sentence to a solved schedule</h2>
            <p>Three steps, the same for one class or a hundred.</p>
          </div>
          <div className="steps">
            {STEPS.map((s, i) => (
              <div className="step" key={s.title}>
                <div className="step-number">{String(i + 1).padStart(2, "0")}</div>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </div>
            ))}
          </div>
          <div className="quick-links" style={{ marginTop: "40px" }}>
            <Link href="/login" className="btn btn-primary">
              Get started free
            </Link>
          </div>
        </section>
      </main>

      <footer>
        <div className="container footer-row">
          <Logo />
          <span>Hybrid AI + CP-SAT scheduling.</span>
        </div>
      </footer>
    </>
  );
}
