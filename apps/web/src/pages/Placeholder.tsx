import { Construction } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Empty, PageHeader } from "../components/ui";

/** Wird in den späteren Phasen durch die echte Ansicht ersetzt. */
export function Pending({ titleKey, phase }: { titleKey: string; phase: number }) {
  const { t } = useTranslation();
  return (
    <div>
      <PageHeader title={t(titleKey)} />
      <Empty><Construction className="mx-auto mb-2 size-6" aria-hidden />{t("common.comingInPhase", { phase })}</Empty>
    </div>
  );
}
