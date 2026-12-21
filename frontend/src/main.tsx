import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { CatalogProvider } from "./catalog";
import { BrandLayout, PlainLayout } from "./components/Layout";
import { AnalysisPage } from "./pages/AnalysisPage";
import { BrandPage } from "./pages/BrandPage";
import { BrandWizard } from "./pages/BrandWizard";
import { BrandingPage } from "./pages/BrandingPage";
import { CostsPage } from "./pages/CostsPage";
import { Home } from "./pages/Home";
import { IntegrationsPage } from "./pages/IntegrationsPage";
import { MediaPage } from "./pages/MediaPage";
import { MemoryPage } from "./pages/MemoryPage";
import { MyAccountsPage } from "./pages/MyAccountsPage";
import { PlannedStep } from "./pages/PlannedStep";
import { TeamPage } from "./pages/TeamPage";
import { TopicsPage } from "./pages/TopicsPage";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <CatalogProvider>
        <Routes>
          <Route element={<PlainLayout />}>
            <Route index element={<Home />} />
            <Route path="nowa-marka" element={<BrandWizard />} />
            <Route path="ustawienia" element={<IntegrationsPage />} />
            <Route path="koszty" element={<CostsPage />} />
          </Route>
          <Route path="marka/:brandId" element={<BrandLayout />}>
            <Route index element={<Navigate to="marka" replace />} />
            <Route path="marka" element={<BrandPage />} />
            <Route path="analiza" element={<AnalysisPage />} />
            <Route path="tematy" element={<TopicsPage />} />
            <Route path="produkcja" element={<PlannedStep stepKey="production" />} />
            <Route path="publikacja" element={<PlannedStep stepKey="publishing" />} />
            <Route path="branding" element={<BrandingPage />} />
            <Route path="materialy" element={<MediaPage />} />
            <Route path="konta" element={<MyAccountsPage />} />
            <Route path="zespol" element={<TeamPage />} />
            <Route path="pamiec" element={<MemoryPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </CatalogProvider>
    </BrowserRouter>
  </StrictMode>,
);
