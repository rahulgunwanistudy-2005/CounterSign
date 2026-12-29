import { ProductPage } from "./product";

export default async function Page({
  params,
}: {
  params: Promise<{ handle: string; slug: string }>;
}) {
  const { handle, slug } = await params;
  return <ProductPage handle={handle} slug={slug} />;
}
