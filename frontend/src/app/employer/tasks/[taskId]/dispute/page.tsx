import { Suspense } from "react";
import { RaiseDisputePage } from "@/components/completion/DisputePages";

type Props = { params: Promise<{ taskId: string }> };

export default function Page(props: Props) {
  return <Suspense fallback={<p role="status">در حال دریافت اطلاعات…</p>}><DisputeRoute {...props}/></Suspense>;
}

async function DisputeRoute({ params }: Props) {
  const { taskId } = await params;
  return <RaiseDisputePage taskId={taskId}/>;
}
