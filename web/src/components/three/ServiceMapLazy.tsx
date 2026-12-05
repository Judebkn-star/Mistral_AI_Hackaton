"use client";

import dynamic from "next/dynamic";

// Three.js ne sait pas se rendre côté serveur : le canvas n'arrive qu'au navigateur.
const ServiceMap = dynamic(() => import("./ServiceMap"), {
  ssr: false,
  loading: () => <div className="h-[250px] rounded-[20px] border border-line bg-panel-2 sm:h-[290px]" />,
});
export default ServiceMap;
