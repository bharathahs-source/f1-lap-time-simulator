function [x, info] = sqp_base(fun, many, x, lb, ub, maxIter, tol)
%SQP_BASE Sequential quadratic programming in base MATLAB (no toolboxes).
%   Minimises T(x) subject to h(x) >= 0 and lb <= x <= ub.
%     e = fun(x)        returns {T, dT (n x 1), h (m x 1), dh (m x n)}
%     [T, H] = many(X)  evaluates every column of X at once (line search)
%   Hessian: damped BFGS. QP subproblem: primal-dual interior point.
%   Globalisation: trust box on the step plus an exact-penalty line search.
    n = numel(x);
    B = eye(n); box = 0.5; rho = 1; fails = 0;
    steps = 2.^(0:-1:-9);
    e = fun(x); info.iterations = 0;
    for it = 1:maxIter
        [T, g, h, A] = deal(e{:});
        lo = max(lb - x, -box); hi = min(ub - x, box);
        [d, lam] = qp_interior(B, g, [A; eye(n); -eye(n)], [-h; lo; -hi]);
        m = numel(h);
        rho = max(rho, 2 * max(lam(1:m)));
        merit0 = T + rho * sum(max(-h, 0));
        gain = -(g' * d) + rho * sum(max(-h, 0));     % predicted decrease
        info.iterations = it;
        if gain < tol, break; end
        X = min(max(repmat(x, 1, numel(steps)) + d * steps, repmat(lb, 1, numel(steps))), ...
                repmat(ub, 1, numel(steps)));
        [Tt, Ht] = many(X);
        merit = Tt + rho * sum(max(-Ht, 0), 1);
        [bestM, j] = min(merit);
        if bestM > merit0 - 1e-3 * steps(j) * gain
            % No progress: restart the curvature estimate with a smaller box.
            fails = fails + 1; B = eye(n); box = box / 4;
            if fails >= 4, break; end
            continue;
        end
        fails = 0;
        if steps(j) == 1, box = min(2 * box, 2); end
        xNew = X(:, j);
        eNew = fun(xNew);
        s = xNew - x;
        y = (eNew{2} - eNew{4}' * lam(1:m)) - (g - A' * lam(1:m));
        Bs = B * s; sBs = s' * Bs; sy = s' * y;
        if sy < 0.2 * sBs                              % Powell damping
            th = 0.8 * sBs / (sBs - sy);
            y = th * y + (1 - th) * Bs; sy = s' * y;
        end
        if sBs > 1e-14 && sy > 1e-14
            B = B - (Bs * Bs') / sBs + (y * y') / sy;
            B = (B + B') / 2;
        end
        x = xNew; e = eNew;
    end
end

function [d, z] = qp_interior(B, g, G, r)
% min 1/2 d'Bd + g'd  s.t.  G d >= r   (Mehrotra predictor-corrector)
    n = numel(g); m = numel(r);
    d = zeros(n, 1);
    s = max(G * d - r, 1e-2); z = 1e-2 * ones(m, 1);
    for k = 1:60
        rd = B * d + g - G' * z;
        rp = G * d - s - r;
        mu = (s' * z) / m;
        if mu < 1e-11 && norm(rd, inf) < 1e-9 && norm(rp, inf) < 1e-9, break; end
        W = z ./ s;
        K = B + G' * (repmat(W, 1, n) .* G) + 1e-12 * eye(n);
        [R, bad] = chol((K + K') / 2);
        if bad, break; end
        % Predictor
        rc = s .* z;
        [dd, ds, dz] = newton(R, G, W, s, rd, rp, rc);
        a = min(ratio(s, ds), ratio(z, dz));
        muA = ((s + a * ds)' * (z + a * dz)) / m;
        % Corrector
        rc = s .* z + ds .* dz - (muA / mu)^3 * mu;
        [dd, ds, dz] = newton(R, G, W, s, rd, rp, rc);
        a = 0.995 * min(ratio(s, ds), ratio(z, dz));
        d = d + a * dd; s = s + a * ds; z = z + a * dz;
    end
end

function [dd, ds, dz] = newton(R, G, W, s, rd, rp, rc)
    dd = R \ (R' \ (-rd - G' * (W .* rp + rc ./ s)));
    ds = G * dd + rp;
    dz = -(rc ./ s) - W .* ds;
end

function a = ratio(v, dv)
    q = dv < 0;
    a = min([1; -v(q) ./ dv(q)]);
end
