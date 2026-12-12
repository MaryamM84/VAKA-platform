import { Suspense } from "react";
import CompletionPage from "@/components/completion/CompletionPage";

type Props = { params: Promise<{ taskId: string }> };

export default function Page(props: Props) {
  return <Suspense fallback={<p role="status">در حال دریافت اطلاعات…</p>}><ReviewRoute {...props}/></Suspense>;
}

async function ReviewRoute({ params }: Props) {
  const { taskId } = await params;
  return <CompletionPage taskId={taskId} mode="employer"/>;
}
