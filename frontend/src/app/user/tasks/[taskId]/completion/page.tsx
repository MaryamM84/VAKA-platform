import { Suspense } from "react";
import CompletionPage from "@/components/completion/CompletionPage";

type Props = { params: Promise<{ taskId: string }> };

export default function Page(props: Props) {
  return <Suspense fallback={<p role="status">در حال دریافت اطلاعات…</p>}><CompletionRoute {...props}/></Suspense>;
}

async function CompletionRoute({ params }: Props) {
  const { taskId } = await params;
  return <CompletionPage taskId={taskId} mode="worker"/>;
}
