"use client";
import { useRouter } from "next/navigation";
import ProfileCard, { useServerCred, type Cred } from "@/components/app/profile-card";

export default function DetailsForm({ cred: cred0, fix, fixSlot = 1 }: { cred: Cred; fix?: "manager" | "adjuster" | "workshop"; fixSlot?: number }) {
  const router = useRouter();
  const [cred, setCred] = useServerCred(cred0);
  return (
    <div className="wrap pb-14 pt-7 lg:pb-20 lg:pt-12">
      <div className="mx-auto max-w-[760px]">
        <ProfileCard cred={cred} setCred={setCred} onSaved={() => router.refresh()} compact={cred.complete} look="page" fix={fix} fixSlot={fixSlot} />
      </div>
    </div>
  );
}
