"use client";

import dynamic from "next/dynamic";

const AlertBars = dynamic(() => import("./AlertBars"), {
  ssr: false,
  loading: () => <div className="h-[380px] rounded-[20px] border border-line bg-panel-2" />,
});
export default AlertBars;
