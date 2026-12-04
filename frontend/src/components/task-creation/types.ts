//components/task-creation/types.ts

export type SelectedTaskSkill = { skill_id: string; name: string; category_id: string | null };

export interface TaskFormData {
  requiredSkills: SelectedTaskSkill[];
  // اطلاعات اصلی Task
  title: string;
  categoryId: string;
  categoryName: string;
  description: string;
  deliveryCriteria: string;

  // زمان‌بندی
  estimatedDurationMinutes: string;
  proposalDeadlineAt: string;
  executionStartTime: string;
  executionWindowEndAt: string;
  deadlineAt: string;
  urgency: string;

  // نوع موقعیت؛ فقط برای مدیریت فرم
  locationMode: "fixed" | "route";

  // موقعیت ثابت
  locationLatitude: string;
  locationLongitude: string;
  locationCity: string;
  locationRegion: string;
  locationAddress: string;
  locationRadiusMeters: string;
  locationBuilding: string;
  locationUnit: string;
  locationDeliveryNotes: string;

  // مبدأ مسیر
  originLatitude: string;
  originLongitude: string;
  originCity: string;
  originRegion: string;
  originAddress: string;

  // مقصد مسیر
  destinationLatitude: string;
  destinationLongitude: string;
  destinationCity: string;
  destinationRegion: string;
  destinationAddress: string;

  // بودجه
  wageBudgetAmount: string;
  itemCostCapAmount: string;
  invoiceRequired: string;
  goodsPurchaseRequired: string;
}

export const initialTaskFormData: TaskFormData = {
  // اطلاعات اصلی
  requiredSkills: [],
  title: "",
  categoryId: "",
  categoryName: "",
  description: "",
  deliveryCriteria: "",

  // زمان‌بندی
  estimatedDurationMinutes: "",
  proposalDeadlineAt: "",
  executionStartTime: "",
  executionWindowEndAt: "",
  deadlineAt: "",
  urgency: "normal",

  // موقعیت ثابت
  locationMode: "fixed",
  locationLatitude: "",
  locationLongitude: "",
  locationCity: "",
  locationRegion: "",
  locationAddress: "",
  locationRadiusMeters: "2000",
  locationBuilding: "",
  locationUnit: "",
  locationDeliveryNotes: "",

  // مبدأ
  originLatitude: "",
  originLongitude: "",
  originCity: "",
  originRegion: "",
  originAddress: "",

  // مقصد
  destinationLatitude: "",
  destinationLongitude: "",
  destinationCity: "",
  destinationRegion: "",
  destinationAddress: "",

  // بودجه
  wageBudgetAmount: "250000",
  itemCostCapAmount: "",
  invoiceRequired: "true",
  goodsPurchaseRequired: "true",
};
