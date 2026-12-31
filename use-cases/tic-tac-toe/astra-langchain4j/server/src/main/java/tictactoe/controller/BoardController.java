package tictactoe.controller;

import java.net.URI;
import java.util.HashMap;
import java.util.LinkedList;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.support.ServletUriComponentsBuilder;

import tictactoe.model.Board;

@RestController
public class BoardController {
    private Map<String, Board> boards = new HashMap<>();
    private int SLUG_INDEX = 0;
    private String createSlug() {
        return ""+SLUG_INDEX++;
    }

    @GetMapping("/boards")
    public ResponseEntity<LinkedList<Board>> getBoards() {
        LinkedList<Board> list = new LinkedList<>();
        list.addAll(boards.values());
        return ResponseEntity.status(HttpStatus.OK).body(list);
    }

    @PostMapping("/boards")
    public ResponseEntity<String> createBoard(@RequestHeader("Slug") String slug) {
        if (slug == null) slug = createSlug();

        boards.put(slug, new Board());
        URI location = ServletUriComponentsBuilder.fromCurrentRequest()
                .path("/{id}")
                .buildAndExpand(slug)
                .toUri();
        return ResponseEntity.created(location).body("new board created.");
    }

    @GetMapping("/boards/{id}")
    public ResponseEntity<Board> getBoard(@PathVariable String id) {
        return ResponseEntity.status(HttpStatus.OK).body(boards.get(id));
    }

    @PutMapping("/boards/{id}/{row}/{column}")
    public ResponseEntity<String> setToken(@PathVariable String id, @PathVariable int row, @PathVariable int column, @RequestBody String token) {
        Board board = boards.get(id);
        if (board.board[row][column].equals("")) {
            board.board[row][column] = token;
            return new ResponseEntity<String>(HttpStatus.NO_CONTENT);
        }
        return new ResponseEntity<String>(HttpStatus.CONFLICT);
    }
}
