import { Storefront } from "./storefront";

export default async function StorePage({ params }: { params: Promise<{ handle: string }> }) {
  return <Storefront handle={(await params).handle} />;
}
