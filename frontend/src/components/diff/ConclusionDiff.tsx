export default function ConclusionDiff({
  original,
  branch,
}: {
  original: string;
  branch: string;
}) {
  return (
    <div className="side-by-side">
      <div className="concl-col">
        <h4>Original conclusion</h4>
        <p>{original}</p>
      </div>
      <div className="concl-col changed">
        <h4>After your challenge</h4>
        <p>{branch}</p>
      </div>
    </div>
  );
}
