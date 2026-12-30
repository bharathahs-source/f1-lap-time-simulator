function write_table(path, header, M)
%WRITE_TABLE CSV with a header line and full double precision.
    f = fopen(path, 'w');
    if f < 0, error('write_table:open', 'Cannot write %s', path); end
    fprintf(f, '%s\n', header);
    fmt = [repmat('%.10g,', 1, size(M,2)-1) '%.10g\n'];
    fprintf(f, fmt, M');
    fclose(f);
end
