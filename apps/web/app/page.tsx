import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { ThemeToggle } from "@/components/theme-toggle";
import { Wordmark } from "@/components/wordmark";

export default async function Home() {
  if (!(await cookies()).has("nexus_session")) redirect("/login");
  return (
    <main className="flex items-center justify-between p-6">
      <Wordmark />
      <ThemeToggle />
    </main>
  );
}
