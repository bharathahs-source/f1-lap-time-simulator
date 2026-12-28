function write_text(path, txt)
%WRITE_TEXT Write a character array to a file.
    f = fopen(path, 'w');
    if f < 0, error('write_text:open', 'Cannot write %s', path); end
    fprintf(f, '%s\n', txt);
    fclose(f);
end
