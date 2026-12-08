export default function TrendChart({trends}) {
  const maxTotal = Math.max(1, ...trends.map(week => week.total));
  return (
    <section className="panel trend-panel" aria-labelledby="trend-heading">
      <div className="section-top">
        <div>
          <h2 id="trend-heading">Reports over time</h2>
          <p>Weekly reports created in the last {trends.length} weeks.</p>
        </div>
      </div>
      {!trends.length ? <p className="muted">No trend data available.</p> : (
        <>
          <div className="trend-chart" role="img" aria-label="Weekly report totals shown as bars; detailed data follows.">
            {trends.map(week => (
              <div className="trend-column" key={week.week}>
                <span className="trend-total">{week.total}</span>
                <div className="trend-track"><div className="trend-bar" style={{height: `${Math.max(4, week.total / maxTotal * 100)}%`}}/></div>
                <span className="trend-label">{week.week.slice(5)}</span>
              </div>
            ))}
          </div>
          <div className="table-scroll">
            <table className="trend-table">
              <caption>Weekly totals, category breakdown, and open versus resolved reports</caption>
              <thead><tr><th scope="col">Week of</th><th scope="col">Total</th><th scope="col">Open</th><th scope="col">Resolved</th>
                <th scope="col">Road</th><th scope="col">Lighting</th><th scope="col">Waste</th><th scope="col">Sidewalk</th><th scope="col">Other</th></tr></thead>
              <tbody>{trends.map(week => (
                <tr key={week.week}>
                  <th scope="row">{week.week}</th>
                  <td>{week.total}</td>
                  <td>{week.total - week.statuses.Resolved}</td>
                  <td>{week.statuses.Resolved}</td>
                  <td>{week.categories.Road}</td>
                  <td>{week.categories.Lighting}</td>
                  <td>{week.categories.Waste}</td>
                  <td>{week.categories.Sidewalk}</td>
                  <td>{week.categories.Other}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}