export function GET(): Response {
  return Response.json({ service: "countersign-web", status: "ok" });
}
