import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { CatalogProvider } from "./catalog";
import { BrandLayout, PlainLayout } from "./components/Layout";
import { NotificationsProvider } from "./components/Notifications";
import { AnalysisPage } from "./pages/AnalysisPage";
import { BrandPage } from "./pages/BrandPage";
import { BrandWizard } from "./pages/BrandWizard";
import { BrandingPage } from "./pages/BrandingPage";
import { CostsPage } from "./pages/CostsPage";
import { EditorPage } from "./pages/EditorPage";
import { FirstWavePage } from "./pages/FirstWavePage";
import { FlowPage } from "./pages/FlowPage";
import { Home } from "./pages/Home";
import { IntegrationsPage } from "./pages/IntegrationsPage";
import { MemoryPage } from "./pages/MemoryPage";
import { NewBrandPage } from "./pages/NewBrandPage";
import { MyAccountsPage } from "./pages/MyAccountsPage";
import { AudiencePage } from "./pages/AudiencePage";
import { PublishingPage } from "./pages/PublishingPage";
import { ProductionPage } from "./pages/ProductionPage";
import { TeamPage } from "./pages/TeamPage";
import { TopicsPage } from "./pages/TopicsPage";
import { TransferPage } from "./pages/TransferPage";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <CatalogProvider>
        <NotificationsProvider>
          <Routes>
            <Route element={<PlainLayout wide />}>
              <Route index element={<Home />} />
            </Route>
            <Route element={<PlainLayout />}>
              <Route path="nowa-marka" element={<NewBrandPage />} />
              <Route path="nowa-marka/wlasna" element={<BrandWizard />} />
              <Route path="nowa-marka/kreator" element={<FirstWavePage />} />
              <Route path="nowa-marka/kreator/:draftId" element={<FirstWavePage />} />
              <Route path="ustawienia" element={<IntegrationsPage />} />
              <Route path="koszty" element={<CostsPage />} />
              <Route path="przenies" element={<TransferPage />} />
            </Route>
            <Route path="marka/:brandId/produkcja/:itemId/montaz" element={<EditorPage />} />
            <Route path="marka/:brandId" element={<BrandLayout />}>
              <Route index element={<Navigate to="przyplyw" replace />} />
              <Route path="przyplyw" element={<FlowPage />} />
              <Route path="marka" element={<BrandPage />} />
              <Route path="analiza" element={<AnalysisPage />} />
              <Route path="tematy" element={<TopicsPage />} />
              <Route path="produkcja" element={<ProductionPage />} />
              <Route path="publikacja" element={<PublishingPage />} />
              <Route path="branding" element={<BrandingPage />} />
              <Route path="konta" element={<MyAccountsPage />} />
              <Route path="odbiorcy" element={<AudiencePage />} />
              <Route path="zespol" element={<TeamPage />} />
              <Route path="pamiec" element={<MemoryPage />} />
              <Route path="koszty" element={<CostsPage />} />
              <Route path="ustawienia" element={<IntegrationsPage />} />
              <Route path="przenies" element={<TransferPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </NotificationsProvider>
      </CatalogProvider>
    </BrowserRouter>
  </StrictMode>,
);
