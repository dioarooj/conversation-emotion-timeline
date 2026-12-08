import type { ModelStatus as Status } from "../model/useClassifier";

export function ModelStatus({ status }: { status: Status }) {
  if (status.state === "ready") return <p className="status ok">Model loaded. Everything runs on your device.</p>;
  if (status.state === "error") return <p className="status err">Could not load the model: {status.message}</p>;
  return (
    <div className="status" role="status">
      Downloading the model, only the first time ({status.percent}%)
      <progress max={100} value={status.percent} />
    </div>
  );
}
