export const homeFor = (role) => ({ officer: "/officer", upazila: "/area", admin: "/admin" }[role] || "/");
export const NEEDS = { "/bookings": ["farmer"], "/call": ["farmer", "officer"], "/saved": ["farmer"], "/officer": ["officer"], "/area": ["upazila", "admin"], "/admin": ["admin"], "/account": ["farmer", "officer", "upazila", "admin"] };
