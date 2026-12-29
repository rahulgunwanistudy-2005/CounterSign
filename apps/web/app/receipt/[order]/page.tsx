import { ReceiptPage } from "./receipt";

export default async function Page({ params }: { params: Promise<{ order: string }> }) {
  return <ReceiptPage order={(await params).order} />;
}
