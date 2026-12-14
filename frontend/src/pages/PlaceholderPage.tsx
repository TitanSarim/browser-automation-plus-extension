export function PlaceholderPage({
  title,
  blurb,
  phase,
}: {
  title: string
  blurb: string
  phase: string
}) {
  return (
    <section>
      <div className="page-hero">
        <div>
          <h2>{title}</h2>
          <p>{blurb}</p>
        </div>
      </div>
      <div className="panel empty-state">
        <strong>Module section ready</strong>
        {phase}
        <div className="coming-badge">Coming next</div>
      </div>
    </section>
  )
}
