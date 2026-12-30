function [k, dk] = curvature_at(c, s)
%CURVATURE_AT |curvature| and its derivative at (any) distance s.
    s = mod(s, c.L);
    i = min(floor(s / c.h) + 1, c.n);
    x = s - (i - 1) * c.h;
    a = c.kcoef(i(:), :);
    x = x(:);
    k = ((a(:,1).*x + a(:,2)).*x + a(:,3)).*x + a(:,4);
    sg = sign(k);
    if nargout > 1
        dk = sg .* ((3*a(:,1).*x + 2*a(:,2)).*x + a(:,3));
        dk = reshape(dk, size(s));
    end
    k = reshape(abs(k), size(s));
end
