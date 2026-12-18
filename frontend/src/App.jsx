import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { homeFor } from "./format";
import Activity from "./pages/Activity";
import Agreements from "./pages/Agreements";
import Dashboard from "./pages/Dashboard";
import Reports from "./pages/Reports";
import Maintenance from "./pages/Maintenance";
import Payments from "./pages/Payments";
import RequestDetail from "./pages/RequestDetail";
import { MyRepairDetail, MyRepairsList } from "./pages/MyRepairs";
import Receipt from "./pages/Receipt";
import Rent from "./pages/Rent";
import { ForgotPassword, Login, Register, ResetPassword } from "./pages/AuthPages";
import Join from "./pages/Join";
import MyHome from "./pages/MyHome";
import Profile from "./pages/Profile";
import Properties from "./pages/Properties";
import PropertyDetail from "./pages/PropertyDetail";
import TenancyDetail from "./pages/TenancyDetail";
import TenantDetail from "./pages/TenantDetail";
import Tenants from "./pages/Tenants";

/** Signed-in users only, optionally limited to one role. Wrong role goes to that user's own home. */
function Guard({ role }) {
  const { user, loading } = useAuth();
  if (loading) return <Spinner />;
  if (!user) return <Navigate to="/login" replace />;
  if (role && user.role !== role) return <Navigate to={homeFor(user)} replace />;
  return <Outlet />;
}

function Landing() {
  const { user, loading } = useAuth();
  if (loading) return <Spinner />;
  return <Navigate to={user ? homeFor(user) : "/login"} replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/join" element={<Join />} />
          <Route element={<Layout_ />}>
            <Route element={<Guard role="owner" />}>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/properties" element={<Properties />} />
              <Route path="/properties/:id" element={<PropertyDetail />} />
              <Route path="/tenants" element={<Tenants />} />
              <Route path="/tenants/:id" element={<TenantDetail />} />
              <Route path="/tenancies/:id" element={<TenancyDetail />} />
              <Route path="/agreements" element={<Agreements />} />
              <Route path="/rent" element={<Rent />} />
              <Route path="/reports" element={<Reports />} />
              <Route path="/activity" element={<Activity />} />
              <Route path="/maintenance" element={<Maintenance />} />
              <Route path="/maintenance/:id" element={<RequestDetail />} />
              <Route path="/payments" element={<Payments />} />
              <Route path="/payments/:id/receipt" element={<Receipt />} />
            </Route>
            <Route element={<Guard role="tenant" />}>
              <Route path="/my-home" element={<MyHome />} />
              <Route path="/my-receipts/:id" element={<Receipt />} />
              <Route path="/my-repairs" element={<MyRepairsList />} />
              <Route path="/my-repairs/:id" element={<MyRepairDetail />} />
            </Route>
            <Route element={<Guard />}>
              <Route path="/profile" element={<Profile />} />
            </Route>
          </Route>
          <Route path="*" element={<Landing />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

/** Layout needs a signed-in user; render nothing until the session check finishes. */
function Layout_() {
  const { user, loading } = useAuth();
  if (loading) return <Spinner />;
  if (!user) return <Navigate to="/login" replace />;
  return <Layout />;
}
