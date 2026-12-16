export function menuMonths(day) {
  const monday = new Date(day);
  monday.setDate(day.getDate() - ((day.getDay() + 6) % 7));
  const friday = new Date(monday);
  friday.setDate(monday.getDate() + 11);
  return [...new Set([monday, friday].map(d =>
    d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0")
  ))];
}

export async function loadMenuMonth(key, selectedSchool, signal) {
  const [year, month] = key.split("-");
  const monthNumber = Number(month);
  const lastDay = new Date(Number(year), monthNumber, 0).getDate();
  const url = `https://apiservicelocatorstenant.fdmealplanner.com/api/v1/data-locator-webapi/3/meals?menuId=0&accountId=651&locationId=${selectedSchool}&mealPeriodId=2&tenantId=3&monthId=${monthNumber}&startDate=${year}/${month}/01&endDate=${year}/${month}/${lastDay}&timeOffset=480`;
  const res = await fetch(url, { signal, cache: "no-store" });
  if (!res.ok) throw new Error("Lunch request failed " + res.status);
  const raw = await res.json();
  if (!Array.isArray(raw?.result) || raw.success === false || raw.isSuccess === false)
    throw new Error("Invalid lunch response");
  const rows = raw.result;
  const isShownOnMenu = (value) => value === 1 || value === true || value === "1" || value === "true";

  const cleanMenuName = (value) => {
    if (!value) return "";
    const textarea = document.createElement("textarea");
    textarea.innerHTML = String(value);
    return textarea.value.replace(/\s+/g, " ").trim();
  };

  const getMenuItemName = (item) => cleanMenuName(
    item?.componentEnglishName ||
    item?.ComponentEnglishName ||
    item?.englishAlternateName ||
    item?.EnglishAlternateName ||
    item?.name ||
    item?.componentName ||
    item?.ComponentName ||
    ""
  );

  const uniqueItems = (items) => Array.from(new Set((items || []).map(cleanMenuName).filter(Boolean)));

  const extractItemsFromXml = (xmlText) => {
    if (!xmlText || typeof DOMParser === "undefined") return [];
    try {
      const doc = new DOMParser().parseFromString(xmlText, "text/xml");
      return Array.from(doc.querySelectorAll("Details, Items"))
        .filter((node) => {
          const show = node.getAttribute("IsShowOnMenu") || node.querySelector("IsShowOnMenu")?.textContent;
          return isShownOnMenu(show);
        })
        .map((node) => {
          const attrName =
            node.getAttribute("ComponentEnglishName") ||
            node.getAttribute("EnglishAlternateName") ||
            node.getAttribute("ComponentName");
          const childName =
            node.querySelector("ComponentEnglishName")?.textContent ||
            node.querySelector("EnglishAlternateName")?.textContent ||
            node.querySelector("ComponentName")?.textContent;
          return cleanMenuName(attrName || childName || "");
        })
        .filter(Boolean);
    } catch (err) {
      console.warn("Lunch XML parse failed:", err);
      return [];
    }
  };
  const normalized = rows
    .map((row) => {
      const dateStr = row.strMenuForDate || row.menuForDate || row.date;
      if (!dateStr || !String(dateStr).startsWith(key + "-")) return null;

      const dateKey = String(dateStr).slice(0, 10);
      const recipeRows = [
        ...(Array.isArray(row.menuRecipiesData) ? row.menuRecipiesData : []),
        ...(Array.isArray(row.menuRecipesData) ? row.menuRecipesData : []),
      ];

      if (!recipeRows.length && Array.isArray(row.allMenuRecipes)) {
        recipeRows.push(...row.allMenuRecipes);
      }

      let items = recipeRows
        .filter((item) => isShownOnMenu(item?.isShowOnMenu ?? item?.IsShowOnMenu))
        .sort((a, b) => Number(a.sequenceNumber || a.SequenceNumber || 0) - Number(b.sequenceNumber || b.SequenceNumber || 0))
        .map(getMenuItemName);

      if (items.length === 0) {
        items = extractItemsFromXml(row.xmlMenuRecipes || row.allMenuRecipesXML);
      }

      return {
        date: new Date(dateKey + "T00:00:00"),
        items: uniqueItems(items),
      };
    })
    .filter(Boolean);
  if (rows.length && !normalized.length) throw new Error("Missing lunch dates");
  return normalized;
}
