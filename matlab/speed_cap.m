function [Ecap, dEcap] = speed_cap(c, k, dk)
%SPEED_CAP Highest speed (as E = v^2/2) at which the car can still hold line.
%   At the pure cornering limit no tyre force is left even to overcome
%   rolling resistance, so accelerating and braking limits contradict each
%   other (aDrive < -aBrake). The largest consistent speed leaves
%   tyre = aRoll/2 in the friction circle:
%       mu^2 (g + cL w)^2 - (w k)^2 = (aRoll/2)^2,   w = v^2,
%   a quadratic in w solved in closed form. dEcap is d(Ecap)/ds.
    wTop = c.top_speed_m_s^2;
    A = c.mu^2 * c.cL^2 - k.^2;
    B = c.mu^2 * c.gravity_m_s2 * c.cL;          % half the linear term
    C = c.mu^2 * c.gravity_m_s2^2 - (c.aRoll/2)^2;
    w = inf(size(k));
    q = A < 0;                                   % otherwise aero always wins
    w(q) = (B + sqrt(B^2 - A(q) * C)) ./ (-A(q));
    free = w >= wTop;
    w(free) = wTop;
    Ecap = w / 2;
    if nargout > 1
        dw = k .* w.^2 ./ (A .* w + B) .* dk;    % implicit differentiation
        dw(free) = 0;
        dEcap = dw / 2;
    end
end
