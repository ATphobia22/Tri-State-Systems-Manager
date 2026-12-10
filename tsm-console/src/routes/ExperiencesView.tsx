import { Link } from 'react-router';

const experiences = [
  { to: '/experience/living-river', title: 'Living River Valley', description: 'Explore the regional river-valley experience and its linked public data layers.', category: 'Regional exploration' },
  { to: '/experience/scenario-sandbox', title: 'Engineering Scenario Sandbox', description: 'Explore illustrative adaptation scenarios with explicit screening-only boundaries.', category: 'Scenario exploration' },
  { to: '/experience/evidence-storyboard', title: 'Evidence Cinema Storyboard', description: 'Review evidence-led visual storytelling and the source context behind a scene.', category: 'Evidence communication' },
] as const;

export default function ExperiencesView(): JSX.Element {
  return (
    <main style={{ padding: 'clamp(1rem, 3vw, 2.5rem)', maxWidth: 1120, margin: '0 auto' }}>
      <p style={{ color: '#287d85', fontWeight: 800, letterSpacing: '.12em', fontSize: '.72rem' }}>TRI-STATE SYSTEMS MANAGER</p>
      <h1 style={{ color: '#17324d', marginBottom: '.4rem' }}>Experiences</h1>
      <p style={{ color: '#526477', maxWidth: 760, lineHeight: 1.6 }}>Open the existing interactive experiences. Each experience retains its own evidence, simulation and presentation boundaries.</p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 280px), 1fr))', gap: 16, marginTop: 24 }}>
        {experiences.map((experience) => (
          <article key={experience.to} style={{ border: '1px solid #d6e0e8', borderRadius: 14, padding: 20, background: '#fff', display: 'flex', flexDirection: 'column', gap: 12 }}>
            <span style={{ color: '#287d85', fontSize: '.72rem', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '.08em' }}>{experience.category}</span>
            <h2 style={{ color: '#17324d', fontSize: '1.2rem', margin: 0 }}>{experience.title}</h2>
            <p style={{ color: '#526477', lineHeight: 1.55, margin: 0, flex: 1 }}>{experience.description}</p>
            <Link to={experience.to} style={{ color: '#145e68', fontWeight: 750, textDecoration: 'underline', textUnderlineOffset: 3, minHeight: 44, display: 'inline-flex', alignItems: 'center' }}>Open experience <span aria-hidden="true">→</span></Link>
          </article>
        ))}
      </div>
    </main>
  );
}
