import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Workspace } from "@/components/workspace";

type Props = { searchParams: Promise<{ c?: string | string[] }> };

export default async function Home({ searchParams }: Props) {
  if (!(await cookies()).has("nexus_session")) redirect("/login");
  const { c } = await searchParams;
  return <Workspace initialConversation={typeof c === "string" ? c : null} />;
}
