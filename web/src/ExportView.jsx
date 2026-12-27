// "3D view to save" in the Export box: the angles of the 3D panel on screen, to read or to type.
import { Cap, Num, Row } from "./ui.jsx";
import { anglesOf, cameraAt, useViews } from "./view3d.js";

export default function ExportView({ store, selected }) {
  const views = useViews(store);
  if (!views.length) return null;
  const v = views.find((q) => selected && q.row === selected[0] && q.col === selected[1]) || views[0];
  const now = anglesOf(v.camera);
  const turn = (patch) => store.turn?.(v, cameraAt(v.camera, { ...now, ...patch }));
  return (
    <>
      <Row label="3D view to save" title="the view on screen is the one that is saved">
        <Cap label="around (°)" title="0: from the front (along E); 90: from the side (along θ)"><Num value={now.around} step={5} onChange={(x) => turn({ around: x })} width={74} /></Cap>
        <Cap label="height (°)" title="0: level with the box; 90: from straight above"><Num value={now.height} step={5} min={-90} max={90} onChange={(x) => turn({ height: x })} width={74} /></Cap>
        <Cap label="distance" title="smaller is closer"><Num value={now.distance} step={0.1} min={0.2} max={20} onChange={(x) => turn({ distance: x })} width={74} /></Cap>
      </Row>
      <p className="hint">Drag the 3D plot or type the angles: exports save what you see.
        {views.length > 1 ? ` These are the angles of panel (${v.row + 1}, ${v.col + 1}); select another 3D panel to set its own.` : ""}</p>
    </>
  );
}
