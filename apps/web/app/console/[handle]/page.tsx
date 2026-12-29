import { ConsolePage } from "./console";

export default async function Page({ params }: { params: Promise<{ handle: string }> }) {
  return <ConsolePage handle={(await params).handle} />;
}
