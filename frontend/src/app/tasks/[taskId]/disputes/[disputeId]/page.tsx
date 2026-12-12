import { Suspense } from "react";
import { DisputeDetailsPage } from "@/components/completion/DisputePages";

type Props = {
  params: Promise<{ taskId: string; disputeId: string }>;
  searchParams: Promise<{ submitted?: string }>;
};

export default function Page(props: Props) {
  return <Suspense fallback={<p role="status">در حال دریافت اطلاعات…</p>}><DisputeDetailsRoute {...props}/></Suspense>;
}

async function DisputeDetailsRoute({ params, searchParams }: Props) {
  const [{ taskId, disputeId }, query] = await Promise.all([params, searchParams]);
  return <DisputeDetailsPage taskId={taskId} disputeId={disputeId} submitted={query.submitted === "1"}/>;
}
