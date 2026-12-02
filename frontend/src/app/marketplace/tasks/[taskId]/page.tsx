import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { notFound } from "next/navigation";
import styles from "@/components/TaskDetail/TaskDetail.module.css";
import {
  sampleOrders,
  sampleOrderTaskId,
} from "@/components/landing/landing-data";

export const metadata: Metadata = {
  title: "واکا | جزئیات سفارش نمونه",
};

export function generateStaticParams() {
  return sampleOrders.map(({ id }) => ({ taskId: sampleOrderTaskId(id) }));
}

export default async function SampleTaskPage({
  params,
}: {
  params: Promise<{ taskId: string }>;
}) {
  const { taskId } = await params;
  const order = sampleOrders.find(({ id }) => sampleOrderTaskId(id) === taskId);
  if (!order) notFound();

  const facts = [
    ["دستمزد پیشنهادی", `${order.price} تومان`],
    ["مدت انجام کار", order.duration],
    ["شیوه انجام کار", order.mode],
    ["موقعیت انجام کار", order.city],
  ];

  return (
    <div className={styles.detailScene}>
      <div
        className={styles.detailPage}
        style={{ maxWidth: 960, marginInline: "auto" }}
      >
        <main className={styles.detailMain} dir="rtl">
          <section className={styles.detailCard}>
            <Link className={styles.detailBack} href="/#jobs">
              <span aria-hidden="true">→</span>
              بازگشت به سفارش‌ها
            </Link>

            <div className={styles.detailTop}>
              <div className={styles.detailText}>
                <div className={styles.detailTags}>
                  <span className={styles.negotiableTag}>سفارش نمونه</span>
                  <span className={styles.negotiableTag}>{order.label}</span>
                </div>
                <h1>{order.title}</h1>
                <p>{order.company}</p>
              </div>
              <div className={styles.detailTaskIcon}>
                <Image
                  src={order.artwork}
                  alt=""
                  width={64}
                  height={64}
                  className="object-contain"
                />
              </div>
            </div>

            <div className={styles.detailStats}>
              {facts.map(([label, value]) => (
                <div className={styles.statBox} key={label}>
                  <div>
                    <strong>{label}</strong>
                  </div>
                  <b>{value}</b>
                </div>
              ))}
            </div>

            <section className={styles.descriptionBox}>
              <div className={styles.descriptionHeading}>
                <strong>شرح کامل کار</strong>
              </div>
              <p>{order.description}</p>
            </section>

            <div className={styles.detailActions}>
              <Link className={styles.submitProposal} href="/marketplace">
                مشاهده بازار کارها
              </Link>
            </div>
          </section>
        </main>
      </div>
    </div>
  );
}
