import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { TopBar } from "@/components/top-bar";

/** The frame around every signed-in page except the workspace. */
export async function PageShell({ children }: { children: React.ReactNode }) {
  if (!(await cookies()).has("nexus_session")) redirect("/login");
  return (
    <div className="flex h-dvh flex-col lg:px-2 lg:pb-2">
      <TopBar />
      <main className="min-h-0 flex-1 overflow-y-auto bg-sheet lg:rounded-md">{children}</main>
    </div>
  );
}
